"""First names from many places, for whoever has to tell "maria" from "money" when nobody typed a capital.

None that is also an everyday word (Will, Grace, Mark, May), or a place we'd have to ask about (Georgia, Jordan). It is no list of our
customers' contacts: those are in seed.py, and he may not know a name better because somebody has saved it.
"""

FIRST_NAMES = frozenset(
    """
    aaron abby abigail adam adele adrian agnes aidan alan albert alex alexander alexis alfred alice alicia alison allison amanda amber amelia amy andre andrea andrew
    andy angela angelina angie ann anna anne annette annie anthony antonia archie arnold arthur ashley audrey austin ava barbara barry beatrice becky ben benjamin
    bernard beth bethany betty beverly billy blake bob bobby brad bradley brandon brenda brendan brent brett brian brittany bruce bryan caleb calvin cameron carl carla
    carol caroline carolyn carrie cathy catherine charles charlie charlotte cheryl chloe chris christina christine christopher cindy claire clara clarence claudia clifford
    clinton colin connie connor corey craig crystal curtis cynthia daisy damian dan daniel danielle danny darren daryl dave david dean debbie deborah debra denise dennis
    derek desmond diana diane dominic don donald donna doris dorothy doug douglas duncan dustin dylan eddie edgar edith edmund edward edwin eileen elaine eleanor eli
    elijah elizabeth ella ellen elliot emily emma eric erica erik erika erin ernest ernie esther ethan eugene eva evan eve evelyn felicity felix fiona frances francis fred
    freddie frederick gabriel gareth gary gavin geoff geoffrey george gerald gilbert gina gladys glen glenn gloria gordon graham greg gregory gwen hannah harold harriet
    harry harvey heather heidi helen helena henry herbert herman howard hugh hugo ian ida irene iris isaac isabel isabelle isla ivan jackie jackson jacob jacqueline jake
    james jamie jane janet janice jared jasmine jason jeff jeffrey jenna jennifer jenny jeremy jerome jerry jesse jessica jill jim jimmy joan joanna joanne joe joel
    john johnny jon jonathan joseph josephine josh joshua joyce judith judy julia julian julie juliet justin karen karl kate katherine kathleen kathryn kathy katie keith
    kelly ken kenneth kenny kevin kim kimberly kirsten kristen kristin kurt kyle larry laura lauren laurie lawrence leah leo leon leonard leroy leslie lewis liam lillian
    linda lindsay lindsey lisa liz logan lois lola lori louis louise lucas lucy luke lydia lynn madison mandy marcus margaret margot marian marie marilyn marion marjorie
    marlene martha martin marvin mary mason matt matthew maureen maurice megan melanie melissa mia michael michelle mike mildred mitchell molly monica morgan nancy naomi
    natalie natasha nathan nathaniel neil nicholas nicola nicole nigel noah nora norma norman oliver olivia oscar owen pamela patricia patrick patty paul paula pauline
    peggy peter phil philip phillip phyllis rachel ralph randy raymond rebecca reginald renee rhonda richard rick ricky riley rita robert roberta rodney roger ron ronald
    rosemary ross roy russell ruth ryan sally sam samantha samuel sandra sara sarah scott sean sebastian seth shane shannon sharon shaun shawn sheila shelley sherry
    shirley sidney simon sonia sophia sophie spencer stacey stacy stan stanley stella stephanie stephen steve steven stewart stuart susan suzanne sylvia tamara tammy tania
    tara ted teresa terrence theo theodore theresa thomas tiffany tim timothy tina todd tom tommy toni tony tracey tracy travis trevor tyler valerie vanessa vera vernon
    veronica vicky vincent virginia vivian walter wanda warren wayne wendy wesley william willie winston yvette yvonne zach zachary zoe

    adriana agustin alberto alejandra alejandro alfonso alfredo alvaro amparo ana andres angelica antonio arturo beatriz benito bruno camila camilo carlos carlota carmen
    carolina catalina cecilia cesar claudio consuelo cristian cristina cristobal daniela diego dolores eduardo elena emiliano emilio enrique ernesto esteban estela eugenia
    federico felipe fernanda fernando francisca francisco gabriela gerardo gilberto giovanni giulia gonzalo graciela guadalupe guillermo gustavo hector hernan ignacio ines
    isabella jaime javier jimena joaquin joao jorge jose josefina juan juana juanita julio lautaro leonardo leticia lorena lorenzo lourdes lucia luciana luis luisa
    manuel manuela marcela marcelo marcia marco marcos margarita maria mariana mariano mario marisol marta martina mateo matias mauricio mercedes miguel natalia
    nicolas noelia norberto nuria octavio olga orlando pablo paola patricio paulo pedro pilar rafael ramiro ramon raul renata ricardo roberto rocio rodolfo rodrigo
    rogelio rosa rosalia rosario ruben salvador santiago sergio silvia sofia soledad susana tatiana teodoro thiago tomas valentina valeria vicente ximena yolanda

    abdul abdullah abena abiodun ada adaeze adebayo adeola adewale aisha akua amadou amara amina aminata ayo ayodele babatunde bola chiamaka chidi chidinma chike chinedu chinonso
    chinwe chioma chukwuemeka damilola ebere ebuka efua emeka emmanuel fatima fatou femi folake funke gbenga halima hauwa ibrahim ifeanyi ifeoma ijeoma ikenna jide kamau
    kehinde khadija kofi kojo kunle kwame kwesi lamine mamadou mariama mohamed musa ngozi nkechi nneka nnamdi nonso obinna olu olumide oluwaseun ousmane rukayat segun seun
    sipho sule taiwo tayo temitope thabo themba tobi tope tunde uche yaa yakubu yemi yetunde yusuf zainab zanele

    aarav abhishek aditi aditya ajay akash akshay alok amit amita ananya anil anita anjali ankit ankita anuj aparna arjun arun asha ashish ashok ashwin bhavna deepa deepak
    deepika dinesh divya farhan ganesh gaurav geeta gita gopal harish imran indira isha jaya jyoti kabir kamal kapil karan karthik kavita kiran krishna lakshmi lalit
    lata mahesh manish manoj meena meera mohan mohit mukesh nadia naveen neeraj neha nikhil nisha nitin padma pankaj parvati pooja pradeep prakash pranav prasad preeti
    priya priyanka radha rahul raj rajesh rajiv rakesh ramesh rani ravi rekha renu rishi ritu rohan rohit rupa sachin sameer sandeep sangeeta sanjay santosh sarita
    shalini shankar shivani shreya shyam sita sneha srinivas sudha sunil sunita suresh swati tanvi uma usha varun vijay vikas vikram vinay vinod vishal yash zara

    ahmad ahmed ali amir anwar avi ayesha bilal dana eitan elif emre farah fatma hamza hana hasan hassan hussein ilan jamal karim khaled layla leila mahmoud mehmet
    mohammad mohammed muhammad mustafa nasser noa omar omer rashid reza ronit salma samir shira tamar tariq yael yasmin yosef youssef zeynep

    akira anh binh daiki duc haruto hiro hiroshi hoa hung jiho jisoo kaito kenji kyoko linh mei ming minh naoko ngoc nguyen phuong quang sakura satoshi takeshi thanh thao
    thi tran tuan wei xiao ying yoko yuki yuna arnel danilo imelda jomar maricel marites rodel rowena

    agnieszka aleksander aleksandra alexei andrei anton bogdan boris dmitri ekaterina ewa franz friedrich fritz galina gerhard hans heike heinz ingrid irina ivana jan jana
    janusz jens johann johannes jurgen karin katarzyna katya klaus krzysztof lars lena lukas magda magdalena marek matthias mikhail mila milan monika nikola nikolai oksana
    oleg olena pavel petra piotr sasha sergei silke stefan svetlana tadeusz tomasz uwe vladimir volodymyr wojciech wolfgang yulia yuri zofia amelie antoine aurelie baptiste
    benoit bernadette camille celine chantal christophe claude clement delphine didier elodie emile etienne fabien florian francois genevieve gilles guillaume henri jacques
    jean juliette laurent luc lucie madeleine manon marcel mathieu mathilde nathalie olivier pascal philippe pierre raphael remi sebastien simone solange sylvie thierry xavier yves

    aaliyah abel abraham abram achieng adan addison adeline agata aiden ainsley alec alessandro alexa alistair allen alonzo alvin amari amos andreea angelo
    angus aoife ari aria ariana arianna ariel arlo armando asa asher ashton atticus aubrey aurora avery axel bailey barrett bashir beau bella bence bennett
    bentley billie blair bobbie bogdana brady brayden brennan brielle brock brody bronwyn brooke bryce bryson byron caden callum camden candice carson carter
    casey chiara ciara clayton clive clyde cody colby cole collin colton conner conor conrad cooper cora corbin courtney cullen cyrus dalton damien damon dante
    darius dawson declan delilah derrick devin devon dexter dillon dimitris dominick donovan dorian drake easton edison eleni eliana elias ellie elliott ellis
    emanuel emerson emery emilia emmett enzo eoin erick euan everett ewan ezekiel ezra fabian faisal finley finn floyd francesca frankie franklin fraser gabor
    gabriella gail garrett gianna gianni gideon giovanna graeme grayson griffin gunnar hailey hamid hamish hank harley harper harrison hayden hazel holden holly
    homer hudson ilaria ioana ioanna isaiah ismael istvan ivy jade jakob jakub jalen jasper jaxon jay jayden jaylen jeremiah jessie jiri jo johan johnathan
    jonah jonas josiah josue judah jude julien julius kai kaleb kane kareem kaylee keaton kelechi kendall kendrick kennedy kenzie kerry khalil kieran killian
    kingsley kobe konstantinos kristopher kwabena lachlan landon laszlo laurel lee leland leonel levi lily lionel lloyd luca luciano lukasz luna mack mackenzie
    maddox madeline madelyn malachi malcolm malgorzata malik mariam marketa marshall mateusz mathew mathias matteo max maximilian maxwell maya mckenzie micah
    mihai miles milo mirela moises moses moshe myles nash nasir nathanael nehemiah nelson nevaeh neville niamh nico niko nikos nixon njeri noel nolan nova
    oakley omari ondrej orion otieno otto padraig paige paisley paloma paolo pawel penelope percy peyton piotrek piper presley preston quentin quincy quinn
    quinton radu rania reece reese reid remy rex rhys robin rocco roland roman romeo rory rowan royce ruby ryder sadie salim samira samson sandy santino saoirse
    sapna saul sawyer scarlett shelby silas siobhan skylar skyler solomon soren stavros sullivan tanner tate tatum taylor teagan tereza terry thaddeus titus
    tobias trent trenton trey tristan troy tucker tyson victor victoria violet virgil vittorio wanjiru weston whitney wilbur willow wyatt xander yannis
    zachariah zahra zane zdenek zion zoey zsofia zuzanna
    """.split()
)
